from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

old_upload_constants = "const 上行合包目标字节 = 20 * 1024, 上行队列最大字节 = 16 * 1024 * 1024, 上行队列最大条目 = 4096;"
new_upload_constants = "const 上行合包目标字节 = 64 * 1024, 上行队列最大字节 = 16 * 1024 * 1024, 上行队列最大条目 = 4096;"
intermediate_upload_constants = "const 上行合包目标字节 = 128 * 1024, 上行队列最大字节 = 16 * 1024 * 1024, 上行队列最大条目 = 4096;"
if old_upload_constants in source:
    source = source.replace(old_upload_constants, new_upload_constants, 1)
elif intermediate_upload_constants in source:
    source = source.replace(intermediate_upload_constants, new_upload_constants, 1)
elif new_upload_constants not in source:
    raise SystemExit("Cannot find expected upload batching constant")


old_constants = "const 下行Grain包字节 = 32 * 1024, 下行Grain尾部阈值 = 512, 下行Grain低水位字节 = Math.max(4096, 下行Grain尾部阈值 * 12), 下行Grain最大等待轮次 = 4;"
new_constants = (
    "const 下行Grain包字节 = 32 * 1024, 下行Grain尾部阈值 = 512, 下行Grain最大等待轮次 = 2;\n"
    "const WS发送积压高水位字节 = 8 * 1024 * 1024, WS发送积压低水位字节 = 4 * 1024 * 1024;"
)
if old_constants in source:
    source = source.replace(old_constants, new_constants, 1)
elif new_constants not in source:
    raise SystemExit("Cannot find expected downlink constants")

old_send = """async function WebSocket发送并等待(webSocket, payload) {
\tconst sendResult = webSocket.send(payload);
\tif (sendResult && typeof sendResult.then === 'function') await sendResult;
}"""
new_send = """async function WebSocket发送并等待(webSocket, payload) {
\tif (typeof webSocket.bufferedAmount === 'number' && webSocket.bufferedAmount > WS发送积压高水位字节) {
\t\tconst 开始等待时间 = Date.now();
\t\twhile (webSocket.readyState === WebSocket.OPEN && webSocket.bufferedAmount > WS发送积压低水位字节) {
\t\t\tif (Date.now() - 开始等待时间 > 30000) throw new Error('WebSocket send buffer stalled for 30 seconds');
\t\t\tawait new Promise(resolve => setTimeout(resolve, 1));
\t\t}
\t\tif (webSocket.readyState !== WebSocket.OPEN) throw new Error('WebSocket closed while waiting for send buffer');
\t}
\tconst sendResult = webSocket.send(payload);
\tif (sendResult && typeof sendResult.then === 'function') await sendResult;
}"""
if old_send in source:
    source = source.replace(old_send, new_send, 1)
elif new_send not in source:
    raise SystemExit("Cannot find expected WebSocket send helper")

old_condition = "if (waitRounds < 下行Grain最大等待轮次 && (generation !== scheduledGeneration || grain.字节数 < 下行Grain低水位字节)) {"
new_condition = "if (waitRounds < 下行Grain最大等待轮次 && generation !== scheduledGeneration) {"
if old_condition in source:
    source = source.replace(old_condition, new_condition, 1)
elif new_condition not in source:
    raise SystemExit("Cannot find expected adaptive flush condition")

schedule_start = source.find("const scheduleFlush = () => {", source.find("function 创建下行Grain发送器"))
if schedule_start < 0:
    raise SystemExit("Cannot locate downlink scheduleFlush")
timer_marker = "\t\tflushTimer = setTimeout(() => {"
timer_index = source.find(timer_marker, schedule_start)
if timer_index < 0:
    raise SystemExit("Cannot locate downlink flush timer")
if not source[:timer_index].endswith("\t\tscheduledGeneration = generation;\n"):
    source = source[:timer_index] + "\t\tscheduledGeneration = generation;\n" + source[timer_index:]

queue_old = """function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列' }) {
\tconst grain = 创建Grain收纳器(上行合包目标字节);
\tlet draining = false;
\tlet closed = false;
\tlet idleResolvers = [];
\tlet activeCompletions = null;"""
queue_new = """function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列' }) {
\tconst grain = 创建Grain收纳器(上行合包目标字节);
\tlet draining = false;
\tlet closed = false;
\tlet drainTimer = null;
\tlet idleResolvers = [];
\tlet activeCompletions = null;"""
if queue_old in source:
    source = source.replace(queue_old, queue_new, 1)
elif queue_new not in source:
    raise SystemExit("Cannot locate upload queue declaration")

clear_old = """\tconst clear = (err = null) => {
\t\tconst closeErr = err || (closed ? new Error(`${名称}: queue closed`) : null);"""
clear_new = """\tconst clear = (err = null) => {
\t\tif (drainTimer) {
\t\t\tclearTimeout(drainTimer);
\t\t\tdrainTimer = null;
\t\t}
\t\tconst closeErr = err || (closed ? new Error(`${名称}: queue closed`) : null);"""
if clear_old in source:
    source = source.replace(clear_old, clear_new, 1)
elif clear_new not in source and clear_new.replace("\t\tconst closeErr", "\t\tsignalDrain();\n\t\tconst closeErr") not in source:
    raise SystemExit("Cannot locate upload queue clear")

drain_old = """\tconst drain = async () => {
\t\tif (draining || closed) return;
\t\tdraining = true;"""
drain_new = """\tconst drain = async () => {
\t\tif (draining || closed) return;
\t\tif (drainTimer) {
\t\t\tclearTimeout(drainTimer);
\t\t\tdrainTimer = null;
\t\t}
\t\tdraining = true;"""
if drain_old in source:
    source = source.replace(drain_old, drain_new, 1)
elif drain_new not in source:
    raise SystemExit("Cannot locate upload queue drain")

enqueue_old = """\t\tgrain.收纳({ chunk, allowRetry, completions });
\t\tif (!draining) drain();
\t\treturn waitForFlush ? completionPromise.then(() => true) : true;"""
enqueue_new = """\t\tgrain.收纳({ chunk, allowRetry, completions });
\t\tif (!draining) {
\t\t\tconst 达到合包阈值 = nextBytes >= 上行合包目标字节 || chunk.byteLength >= 上行合包目标字节;
\t\t\tif (达到合包阈值) {
\t\t\t\tif (drainTimer) {
\t\t\t\t\tclearTimeout(drainTimer);
\t\t\t\t\tdrainTimer = null;
\t\t\t\t}
\t\t\t\tdrain();
\t\t\t} else if (!drainTimer) {
\t\t\t\tdrainTimer = setTimeout(() => {
\t\t\t\t\tdrainTimer = null;
\t\t\t\t\tdrain();
\t\t\t\t}, 1);
\t\t\t}
\t\t}
\t\treturn waitForFlush ? completionPromise.then(() => true) : true;"""
enqueue_intermediate = enqueue_new.replace("}, 1);", "}, 4);")
if enqueue_old in source:
    source = source.replace(enqueue_old, enqueue_new, 1)
elif enqueue_intermediate in source:
    source = source.replace(enqueue_intermediate, enqueue_new, 1)
elif not (
    "grain.收纳({ chunk, allowRetry, completions });" in source
    and "const 达到合包阈值 = nextBytes >= 上行合包目标字节 || chunk.byteLength >= 上行合包目标字节;" in source
    and "}, 1);" in source
):
    raise SystemExit("Cannot locate upload queue enqueue tail")



# Bounded two-write pipeline: preserve FIFO order and retry only failed writes.
queue_state_old = "let activeCompletions = null;"
queue_state_new = "let activeCompletions = null;\n\tlet drainWake = null;"
if queue_state_new not in source:
    if queue_state_old not in source:
        raise SystemExit("Cannot locate upload queue active completion state")
    source = source.replace(queue_state_old, queue_state_new, 1)

signal_old = """\tconst resolveIdle = () => {
\t\tif (grain.字节数 || draining || !idleResolvers.length) return;
\t\tconst resolvers = idleResolvers;
\t\tidleResolvers = [];
\t\tfor (const resolve of resolvers) resolve();
\t};"""
signal_new = signal_old + """

\tconst signalDrain = () => {
\t\tif (!drainWake) return;
\t\tconst wake = drainWake;
\t\tdrainWake = null;
\t\twake();
\t};"""
if signal_new not in source:
    if signal_old not in source:
        raise SystemExit("Cannot locate upload queue idle resolver")
    source = source.replace(signal_old, signal_new, 1)

drain_pipeline = """\tconst drain = async () => {
\t\tif (draining || closed) return;
\t\tif (drainTimer) {
\t\t\tclearTimeout(drainTimer);
\t\t\tdrainTimer = null;
\t\t}
\t\tdraining = true;
\t\tconst pending = [];
\t\tlet writer = null;

\t\tconst updateActiveCompletions = () => {
\t\t\tactiveCompletions = pending.flatMap(entry => entry.item.completions || []);
\t\t};

\t\tconst waitForNextEvent = () => new Promise(resolve => {
\t\t\tlet settled = false;
\t\t\tconst finish = event => {
\t\t\t\tif (settled) return;
\t\t\t\tsettled = true;
\t\t\t\tif (drainWake === wake) drainWake = null;
\t\t\t\tresolve(event);
\t\t\t};
\t\t\tconst wake = () => finish({ type: 'queue' });
\t\t\tdrainWake = wake;
\t\t\tfor (const entry of pending) {
\t\t\t\tentry.promise.then(result => finish({ type: 'write', result }));
\t\t\t}
\t\t});

\t\tconst startWrite = item => {
\t\t\tlet writePromise;
\t\t\ttry {
\t\t\t\twritePromise = Promise.resolve(writer.write(item.chunk));
\t\t\t} catch (err) {
\t\t\t\twritePromise = Promise.reject(err);
\t\t\t}
\t\t\tconst entry = {
\t\t\t\titem,
\t\t\t\tpromise: writePromise.then(
\t\t\t\t\t() => ({ entry, ok: true }),
\t\t\t\t\terror => ({ entry, ok: false, error })
\t\t\t\t)
\t\t\t};
\t\t\tpending.push(entry);
\t\t\tupdateActiveCompletions();
\t\t};

\t\ttry {
\t\t\twhile (!closed) {
\t\t\t\tif (!writer) {
\t\t\t\t\twriter = await 等待可用写入器();
\t\t\t\t\tif (closed) break;
\t\t\t\t\tif (!writer) throw new Error(名称 + ': remote writer unavailable');
\t\t\t\t}

\t\t\t\twhile (pending.length < 2 && !grain.为空 && !closed) {
\t\t\t\t\tconst item = bundle();
\t\t\t\t\tif (!item) break;
\t\t\t\t\tstartWrite(item);
\t\t\t\t}

\t\t\t\tif (!pending.length) break;

\t\t\t\tlet event;
\t\t\t\tif (pending.length === 1 && grain.为空 && !closed) {
\t\t\t\t\tevent = await waitForNextEvent();
\t\t\t\t\tif (event.type === 'queue') continue;
\t\t\t\t} else {
\t\t\t\t\tconst result = await Promise.race(pending.map(entry => entry.promise));
\t\t\t\t\tevent = { type: 'write', result };
\t\t\t\t}

\t\t\t\tif (event.result.ok) {
\t\t\t\t\tconst index = pending.findIndex(entry => entry === event.result.entry);
\t\t\t\t\tif (index >= 0) pending.splice(index, 1);
\t\t\t\t\tsettleCompletions(event.result.entry.item.completions);
\t\t\t\t\tupdateActiveCompletions();
\t\t\t\t\tcontinue;
\t\t\t\t}

\t\t\t\t// A failed WritableStream write can error the stream and reject all queued writes.
\t\t\t\t// Wait for the whole in-flight window, then replay only rejected chunks in FIFO order.
\t\t\t\tconst outcomes = await Promise.all(pending.map(entry => entry.promise));
\t\t\t\tconst failedItems = [];
\t\t\t\tfor (const outcome of outcomes) {
\t\t\t\t\tif (outcome.ok) settleCompletions(outcome.entry.item.completions);
\t\t\t\t\telse failedItems.push(outcome.entry.item);
\t\t\t\t}
\t\t\t\tpending.length = 0;
\t\t\t\tupdateActiveCompletions();
\t\t\t\tif (!failedItems.length) continue;
\t\t\t\tconst writeError = outcomes.find(outcome => !outcome.ok).error;
\t\t\t\tif (closed) break;
\t\t\t\tif (failedItems.some(item => !item.allowRetry) || typeof 重试连接 !== 'function') throw writeError;

\t\t\t\t释放写入器?.();
\t\t\t\tif (closed) break;
\t\t\t\tawait 重试连接();
\t\t\t\tif (closed) break;
\t\t\t\twriter = 获取写入器();
\t\t\t\tif (!writer) throw writeError;

\t\t\t\tactiveCompletions = failedItems.flatMap(item => item.completions || []);
\t\t\t\tfor (let i = 0; i < failedItems.length; i++) {
\t\t\t\t\tawait writer.write(failedItems[i].chunk);
\t\t\t\t\tsettleCompletions(failedItems[i].completions);
\t\t\t\t\tactiveCompletions = failedItems.slice(i + 1).flatMap(item => item.completions || []);
\t\t\t\t}
\t\t\t\tactiveCompletions = null;
\t\t\t}
\t\t} catch (err) {
\t\t\tclosed = true;
\t\t\tclear(err);
\t\t\tlog('[' + 名称 + '] 写入失败: ' + (err?.message || err));
\t\t\ttry { 关闭连接?.(err) } catch (_) { }
\t\t} finally {
\t\t\tif (pending.length) await Promise.all(pending.map(entry => entry.promise));
\t\t\tpending.length = 0;
\t\t\tactiveCompletions = null;
\t\t\tsignalDrain();
\t\t\tdraining = false;
\t\t\tif (!closed && !grain.为空) drain();
\t\t\telse resolveIdle();
\t\t}
\t};"""

clear_start = source.find("\tconst clear = (err = null) => {", source.find("function 创建上行写入队列"))
clear_close_index = source.find("\t\tconst closeErr", clear_start)
if clear_start < 0 or clear_close_index < 0:
    raise SystemExit("Cannot locate upload queue close notification")
clear_prefix = source[clear_start:clear_close_index]
if "\t\tsignalDrain();" not in clear_prefix:
    source = source[:clear_close_index] + "\t\tsignalDrain();\n" + source[clear_close_index:]

drain_start = source.find("\tconst drain = async () => {", source.find("function 创建上行写入队列"))
enqueue_start = source.find("\n\tconst enqueue =", drain_start)
if drain_start < 0 or enqueue_start < 0:
    raise SystemExit("Cannot locate complete upload drain function")

drain_current = source[drain_start:enqueue_start]
if "const waitForNextEvent = () => new Promise(resolve => {" not in drain_current:
    if "await writer.write(item.chunk)" not in drain_current:
        raise SystemExit("Unexpected upload drain implementation; refusing unsafe replacement")
    source = source[:drain_start] + drain_pipeline + source[enqueue_start:]


enqueue_old = "grain.收纳({ chunk, allowRetry, completions });"
enqueue_new = enqueue_old + "\n\t\tsignalDrain();"
if enqueue_new not in source:
    if enqueue_old not in source:
        raise SystemExit("Cannot locate upload enqueue wake-up")
    source = source.replace(enqueue_old, enqueue_new, 1)


speed_http_first_old = "if (isSpeedTestSite(首包.hostname) && 反代上下文.代理类型 === null)"
speed_http_first_new = "if (首包.port === 80 && isSpeedTestSite(首包.hostname) && 反代上下文.代理类型 === null)"
speed_http_old = "if (isSpeedTestSite(hostname) && 反代上下文.代理类型 === null)"
speed_http_new = "if (port === 80 && isSpeedTestSite(hostname) && 反代上下文.代理类型 === null)"
if speed_http_first_old in source:
    source = source.replace(speed_http_first_old, speed_http_first_new, 1)
elif speed_http_first_new not in source:
    raise SystemExit("Cannot locate EHTTP speed-test interception")
speed_http_count = source.count(speed_http_old)
if speed_http_count:
    if speed_http_count != 5:
        raise SystemExit(f"Unexpected speed-test interception count: {speed_http_count}")
    source = source.replace(speed_http_old, speed_http_new)
elif source.count(speed_http_new) != 5:
    raise SystemExit("Cannot verify WebSocket/gRPC speed-test interception guards")


# Optional WebSocket upload diagnostics. Metrics are emitted only when WS_DIAGNOSTICS=1.
global_old = "let config_JSON, 缓存SOCKS5白名单 = null, 调试日志打印 = false;"
global_new = "let config_JSON, 缓存SOCKS5白名单 = null, 调试日志打印 = false, WS诊断日志打印 = false;"
if global_new not in source:
    if global_old not in source:
        raise SystemExit("Cannot locate global diagnostic flag")
    source = source.replace(global_old, global_new, 1)

debug_old = "\t\t调试日志打印 = ['1', 'true'].includes(env.DEBUG) || 调试日志打印;"
debug_new = debug_old + "\n\t\tWS诊断日志打印 = ['1', 'true'].includes(env.WS_DIAGNOSTICS);"
if debug_new not in source:
    if debug_old not in source:
        raise SystemExit("Cannot locate diagnostic environment flag")
    source = source.replace(debug_old, debug_new, 1)

metrics_state_old = "\tlet activeCompletions = null;\n\tlet drainWake = null;"
metrics_state_new = metrics_state_old + "\n\tconst metrics = { queuedBytes: 0, queuedChunks: 0, batches: 0, batchBytes: 0, maxBatchBytes: 0, maxPendingWrites: 0, writeCount: 0, writeDurationMs: 0, maxWriteDurationMs: 0, retries: 0, peakQueueBytes: 0, peakQueueItems: 0 };"
if metrics_state_new not in source:
    if metrics_state_old not in source:
        raise SystemExit("Cannot locate upload queue metrics state")
    source = source.replace(metrics_state_old, metrics_state_new, 1)

bundle_old = "\t\tif (!packed) return null;\n\t\tlet allowRetry = true;"
bundle_new = "\t\tif (!packed) return null;\n\t\tmetrics.batches++;\n\t\tmetrics.batchBytes += packed.chunk.byteLength;\n\t\tmetrics.maxBatchBytes = Math.max(metrics.maxBatchBytes, packed.chunk.byteLength);\n\t\tlet allowRetry = true;"
if bundle_new not in source:
    if bundle_old not in source:
        raise SystemExit("Cannot locate upload bundle metrics")
    source = source.replace(bundle_old, bundle_new, 1)

write_start_old = "\t\tconst startWrite = item => {\n\t\t\tlet writePromise;"
write_start_new = "\t\tconst startWrite = item => {\n\t\t\tconst writeStartedAt = Date.now();\n\t\t\tlet writePromise;"
if write_start_new not in source:
    if write_start_old not in source:
        raise SystemExit("Cannot locate upload write metrics start")
    source = source.replace(write_start_old, write_start_new, 1)

write_promise_old = """\t\t\t\tpromise: writePromise.then(
\t\t\t\t\t() => ({ entry, ok: true }),
\t\t\t\t\terror => ({ entry, ok: false, error })
\t\t\t\t)
\t\t\t};
\t\t\tpending.push(entry);
\t\t\tupdateActiveCompletions();"""
write_promise_new = """\t\t\t\tpromise: writePromise.then(
\t\t\t\t\t() => {
\t\t\t\t\t\tconst elapsed = Date.now() - writeStartedAt;
\t\t\t\t\t\tmetrics.writeCount++;
\t\t\t\t\t\tmetrics.writeDurationMs += elapsed;
\t\t\t\t\t\tmetrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);
\t\t\t\t\t\treturn { entry, ok: true };
\t\t\t\t\t},
\t\t\t\t\terror => {
\t\t\t\t\t\tconst elapsed = Date.now() - writeStartedAt;
\t\t\t\t\t\tmetrics.writeCount++;
\t\t\t\t\t\tmetrics.writeDurationMs += elapsed;
\t\t\t\t\t\tmetrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);
\t\t\t\t\t\treturn { entry, ok: false, error };
\t\t\t\t\t}
\t\t\t\t)
\t\t\t};
\t\t\tpending.push(entry);
\t\t\tmetrics.maxPendingWrites = Math.max(metrics.maxPendingWrites, pending.length);
\t\t\tupdateActiveCompletions();"""
if write_promise_new not in source:
    if write_promise_old not in source:
        raise SystemExit("Cannot locate upload write metrics completion")
    source = source.replace(write_promise_old, write_promise_new, 1)

retry_old = "\t\t\t\tawait 重试连接();"
retry_new = "\t\t\t\tmetrics.retries++;\n\t\t\t\tawait 重试连接();"
if retry_new not in source:
    if retry_old not in source:
        raise SystemExit("Cannot locate upload retry metrics")
    source = source.replace(retry_old, retry_new, 1)

enqueue_old = "\t\tconst nextBytes = grain.字节数 + chunk.byteLength;\n\t\tconst nextItems = grain.条目数 + 1;"
enqueue_new = enqueue_old + "\n\t\tmetrics.queuedBytes += chunk.byteLength;\n\t\tmetrics.queuedChunks++;\n\t\tmetrics.peakQueueBytes = Math.max(metrics.peakQueueBytes, nextBytes);\n\t\tmetrics.peakQueueItems = Math.max(metrics.peakQueueItems, nextItems);"
if enqueue_new not in source:
    if enqueue_old not in source:
        raise SystemExit("Cannot locate upload enqueue metrics")
    source = source.replace(enqueue_old, enqueue_new, 1)

stats_old = """\t\tasync 等待空() {
\t\t\tif (!grain.字节数 && !draining) return;
\t\t\tawait new Promise(resolve => idleResolvers.push(resolve));
\t\t},
\t\t清空() {"""
stats_new = """\t\tasync 等待空() {
\t\t\tif (!grain.字节数 && !draining) return;
\t\t\tawait new Promise(resolve => idleResolvers.push(resolve));
\t\t},
\t\t统计() { return { ...metrics }; },
\t\t清空() {"""
if stats_new not in source:
    if stats_old not in source:
        raise SystemExit("Cannot expose upload queue metrics")
    source = source.replace(stats_old, stats_new, 1)

ws_stats_old = "\tlet WS显式队列字节 = 0, WS显式队列条目 = 0;"
ws_stats_new = ws_stats_old + "\n\tconst WS诊断开始时间 = Date.now();\n\tconst WS接收统计 = { frames: 0, bytes: 0, maxFrameBytes: 0, peakQueuedBytes: 0, peakQueuedFrames: 0, queueWaitMs: 0, maxQueueWaitMs: 0, processingMs: 0, maxProcessingMs: 0 };"
if ws_stats_new not in source:
    if ws_stats_old not in source:
        raise SystemExit("Cannot locate WebSocket receive metrics")
    source = source.replace(ws_stats_old, ws_stats_new, 1)

ws_enqueue_old = "\t\tconst chunkSize = Math.max(0, 有效数据长度(data));\n\t\tconst nextBytes = WS显式队列字节 + chunkSize;"
ws_enqueue_new = ws_enqueue_old + "\n\t\tWS接收统计.frames++;\n\t\tWS接收统计.bytes += chunkSize;\n\t\tWS接收统计.maxFrameBytes = Math.max(WS接收统计.maxFrameBytes, chunkSize);"
if ws_enqueue_new not in source:
    if ws_enqueue_old not in source:
        raise SystemExit("Cannot locate WebSocket frame metrics")
    source = source.replace(ws_enqueue_old, ws_enqueue_new, 1)

# Persist progress snapshots while a WebSocket remains open. This makes short
# Speedtest transfers observable even when the browser keeps the socket alive.
ws_progress_marker = "const WS诊断快照阈值 = 512 * 1024;"
ws_progress_block = """\tconst WS诊断快照阈值 = 512 * 1024;
\tlet WS诊断已快照字节 = 0;
\tconst 保存WS诊断快照 = (kind = 'progress') => {
\t\tif (!WS诊断日志打印 || !env?.KV || typeof env.KV.put !== 'function' || !ctx?.waitUntil) return;
\t\tconst timestamp = Date.now();
\t\tconst diagnosticRecord = {
\t\t\tkind,
\t\t\t...WS接收统计,
\t\t\tupload: 上行写入队列.统计(),
\t\t\tdurationMs: timestamp - WS诊断开始时间,
\t\t\ttimestamp
\t\t};
\t\tconst key = 'wsdiag:' + timestamp + ':' + crypto.randomUUID();
\t\tctx.waitUntil(env.KV.put(key, JSON.stringify(diagnosticRecord), { expirationTtl: 600 }).catch(error => console.log('[WS诊断KV] ' + (error?.message || error))));
\t};"""
if ws_progress_marker not in source:
    source = source.replace(ws_enqueue_new, ws_enqueue_new + "\n\n" + ws_progress_block, 1)

ws_progress_call = """\t\tWS接收统计.maxFrameBytes = Math.max(WS接收统计.maxFrameBytes, chunkSize);"""
ws_progress_call_new = """\t\tWS接收统计.maxFrameBytes = Math.max(WS接收统计.maxFrameBytes, chunkSize);
\t\tif (WS诊断日志打印 && WS接收统计.bytes - WS诊断已快照字节 >= WS诊断快照阈值) {
\t\t\tWS诊断已快照字节 = Math.floor(WS接收统计.bytes / WS诊断快照阈值) * WS诊断快照阈值;
\t\t\t保存WS诊断快照('progress');
\t\t}"""
if ws_progress_call_new not in source:
    if ws_progress_call not in source:
        raise SystemExit("Cannot locate WebSocket snapshot trigger")
    source = source.replace(ws_progress_call, ws_progress_call_new, 1)



ws_task_old = """\t\tWS显式队列字节 = nextBytes;
\t\tWS显式队列条目 = nextItems;
\t\t追加WS显式传输任务(async () => {
\t\t\tWS显式队列字节 = Math.max(0, WS显式队列字节 - chunkSize);
\t\t\tWS显式队列条目 = Math.max(0, WS显式队列条目 - 1);
\t\t\tif (WS显式传输失败) return;
\t\t\tawait 处理WS入站数据(data);
\t\t});"""
ws_task_new = """\t\tWS显式队列字节 = nextBytes;
\t\tWS显式队列条目 = nextItems;
\t\tWS接收统计.peakQueuedBytes = Math.max(WS接收统计.peakQueuedBytes, nextBytes);
\t\tWS接收统计.peakQueuedFrames = Math.max(WS接收统计.peakQueuedFrames, nextItems);
\t\tconst enqueuedAt = Date.now();
\t\t追加WS显式传输任务(async () => {
\t\t\tconst queueWait = Date.now() - enqueuedAt;
\t\t\tWS接收统计.queueWaitMs += queueWait;
\t\t\tWS接收统计.maxQueueWaitMs = Math.max(WS接收统计.maxQueueWaitMs, queueWait);
\t\t\tWS显式队列字节 = Math.max(0, WS显式队列字节 - chunkSize);
\t\t\tWS显式队列条目 = Math.max(0, WS显式队列条目 - 1);
\t\t\tif (WS显式传输失败) return;
\t\t\tconst processingStartedAt = Date.now();
\t\t\ttry { await 处理WS入站数据(data); }
\t\t\tfinally {
\t\t\t\tconst elapsed = Date.now() - processingStartedAt;
\t\t\t\tWS接收统计.processingMs += elapsed;
\t\t\t\tWS接收统计.maxProcessingMs = Math.max(WS接收统计.maxProcessingMs, elapsed);
\t\t\t}
\t\t});"""
if ws_task_new not in source:
    if ws_task_old not in source:
        raise SystemExit("Cannot locate WebSocket task metrics")
    source = source.replace(ws_task_old, ws_task_new, 1)

ws_close_old = """\tserverSock.addEventListener('close', () => {
\t\tcloseSocketQuietly(serverSock);
\t\t收尾WS显式传输();
\t});"""
ws_close_new = """\tserverSock.addEventListener('close', (event) => {
\t\tcloseSocketQuietly(serverSock);
\t\t收尾WS显式传输();
\t\tconst close = { code: event.code, reason: event.reason, wasClean: event.wasClean };
\t\tWS显式传输链.then(() => {
\t\t\tconst upload = 上行写入队列.统计();
\t\t\tif (WS诊断日志打印 && (WS接收统计.bytes >= 256 * 1024 || WS接收统计.frames >= 32)) {
\t\t\t\tconsole.log('[WS诊断] ' + JSON.stringify({ ...WS接收统计, upload, close, durationMs: Date.now() - WS诊断开始时间 }));
\t\t\t}
\t\t});
\t});"""
ws_close_intermediate = """\tserverSock.addEventListener('close', () => {
\t\tcloseSocketQuietly(serverSock);
\t\t收尾WS显式传输();
\t\tWS显式传输链.then(() => {
\t\t\tconst upload = 上行写入队列.统计();
\t\t\tif (WS接收统计.bytes >= 256 * 1024 || WS接收统计.frames >= 32) {
\t\t\t\tlog('[WS诊断] ' + JSON.stringify({ ...WS接收统计, upload, durationMs: Date.now() - WS诊断开始时间 }));
\t\t\t}
\t\t});
\t});"""
ws_close_kv_marker = "const diagnosticRecord = { ...WS接收统计, upload, close, durationMs: Date.now() - WS诊断开始时间, timestamp: Date.now() };"
if ws_close_new not in source and ws_close_kv_marker not in source:
    if ws_close_intermediate in source:
        source = source.replace(ws_close_intermediate, ws_close_new, 1)
    elif ws_close_old in source:
        source = source.replace(ws_close_old, ws_close_new, 1)
    else:
        raise SystemExit("Cannot locate WebSocket close diagnostics")



# Persist short-lived aggregate diagnostics in the existing KV namespace.
# No payloads, destination hosts, client IPs, or UUIDs are stored.
legacy_flag = "\t\tWS诊断日志打印 = ['1', 'true'].includes(env.WS_DIAGNOSTICS) || WS诊断日志打印;"
if legacy_flag in source:
    source = source.replace(legacy_flag, "", 1)

ws_sig_old = "async function 处理WS请求(request, yourUUID, url, 反代上下文 = {}) {"
ws_sig_new = "async function 处理WS请求(request, yourUUID, url, 反代上下文 = {}, env = null, ctx = null) {"
if ws_sig_new not in source:
    if ws_sig_old not in source:
        raise SystemExit("Cannot pass environment context to WebSocket handler")
    source = source.replace(ws_sig_old, ws_sig_new, 1)

ws_call_old = "return await 处理WS请求(request, userID, url, 反代上下文);"
ws_call_new = "return await 处理WS请求(request, userID, url, 反代上下文, env, ctx);"
if ws_call_new not in source:
    if ws_call_old not in source:
        raise SystemExit("Cannot pass environment context from fetch handler")
    source = source.replace(ws_call_old, ws_call_new, 1)

ws_close_current = """\tserverSock.addEventListener('close', (event) => {
\t\tcloseSocketQuietly(serverSock);
\t\t收尾WS显式传输();
\t\tconst close = { code: event.code, reason: event.reason, wasClean: event.wasClean };
\t\tWS显式传输链.then(() => {
\t\t\tconst upload = 上行写入队列.统计();
\t\t\tif (WS诊断日志打印 && (WS接收统计.bytes >= 256 * 1024 || WS接收统计.frames >= 32)) {
\t\t\t\tconsole.log('[WS诊断] ' + JSON.stringify({ ...WS接收统计, upload, close, durationMs: Date.now() - WS诊断开始时间 }));
\t\t\t}
\t\t});
\t});"""
ws_close_kv = """\tserverSock.addEventListener('close', (event) => {
\t\tcloseSocketQuietly(serverSock);
\t\t收尾WS显式传输();
\t\tconst close = { code: event.code, reason: String(event.reason || '').slice(0, 120), wasClean: event.wasClean };
\t\tWS显式传输链.then(() => {
\t\t\tconst upload = 上行写入队列.统计();
\t\t\tif (WS诊断日志打印 && (WS接收统计.bytes >= 256 * 1024 || WS接收统计.frames >= 32)) {
\t\t\t\tconst diagnosticRecord = { ...WS接收统计, upload, close, durationMs: Date.now() - WS诊断开始时间, timestamp: Date.now() };
\t\t\t\tconsole.log('[WS诊断] ' + JSON.stringify(diagnosticRecord));
\t\t\t\tif (env?.KV && typeof env.KV.put === 'function' && ctx?.waitUntil) {
\t\t\t\t\tconst key = 'wsdiag:' + diagnosticRecord.timestamp + ':' + crypto.randomUUID();
\t\t\t\t\tctx.waitUntil(env.KV.put(key, JSON.stringify(diagnosticRecord), { expirationTtl: 600 }).catch(error => console.log('[WS诊断KV] ' + (error?.message || error))));
\t\t\t\t}
\t\t\t}
\t\t});
\t});"""
if ws_close_kv not in source:
    if ws_close_current not in source:
        raise SystemExit("Cannot locate current WebSocket close diagnostics for KV persistence")
    source = source.replace(ws_close_current, ws_close_kv, 1)



# Repair previously generated files where the snapshot helper was inserted
# inside the message handler. It must be in the enclosing request scope.
ws_helper_marker = "\tconst WS诊断快照阈值 = 512 * 1024;"
ws_enqueue_marker = "\tconst 入队WS显式传输 = (data) => {"
ws_helper_start = source.find(ws_helper_marker)
ws_enqueue_start = source.find(ws_enqueue_marker)
if ws_helper_start < 0 or ws_enqueue_start < 0:
    raise SystemExit("Cannot verify WebSocket snapshot helper placement")
if ws_helper_start > ws_enqueue_start:
    ws_helper_end_marker = "\n\t};"
    ws_helper_end = source.find(ws_helper_end_marker, ws_helper_start)
    if ws_helper_end < 0:
        raise SystemExit("Cannot isolate misplaced WebSocket snapshot helper")
    ws_helper_end += len(ws_helper_end_marker)
    ws_helper = source[ws_helper_start:ws_helper_end]
    source = source[:ws_helper_start] + source[ws_helper_end:]
    ws_enqueue_start = source.find(ws_enqueue_marker)
    source = source[:ws_enqueue_start] + ws_helper + "\n\n" + source[ws_enqueue_start:]
    ws_helper_start = source.find(ws_helper_marker)
    ws_enqueue_start = source.find(ws_enqueue_marker)
if ws_helper_start >= ws_enqueue_start:
    raise SystemExit("WebSocket snapshot helper must be declared before the message handler")


# Enforce the upload coalescing interval against the live queue implementation.
ws_upload_timer_marker = "drainTimer = setTimeout(() => {"
if source.count(ws_upload_timer_marker) != 1:
    raise SystemExit("Expected exactly one WebSocket upload drain timer")
ws_upload_timer_start = source.find(ws_upload_timer_marker)
ws_upload_timer_close = source.find(");", ws_upload_timer_start)
ws_upload_timer_brace = source.rfind("},", ws_upload_timer_start, ws_upload_timer_close)
if ws_upload_timer_close < 0 or ws_upload_timer_brace < 0:
    raise SystemExit("Cannot identify the WebSocket upload drain timer delay")
ws_upload_timer_delay = source[ws_upload_timer_brace + 2:ws_upload_timer_close].strip()
if ws_upload_timer_delay not in ("1", "4"):
    raise SystemExit("Unexpected WebSocket upload drain timer delay: " + ws_upload_timer_delay)
if ws_upload_timer_delay == "4":
    source = source[:ws_upload_timer_brace + 2] + " 1" + source[ws_upload_timer_close:]

path.write_text(source, encoding="utf-8")
print("WebSocket transport, 1 ms / 64 KiB upload batching, and HTTP-only speed-test patches applied.")

# Trigger the diagnostic validation workflow for this experiment branch.
