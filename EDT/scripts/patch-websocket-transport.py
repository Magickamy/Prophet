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
\t\t\t\t}, 4);
\t\t\t}
\t\t}
\t\treturn waitForFlush ? completionPromise.then(() => true) : true;"""
enqueue_intermediate = enqueue_new.replace("}, 4);", "}, 1);")
if enqueue_old in source:
    source = source.replace(enqueue_old, enqueue_new, 1)
elif enqueue_intermediate in source:
    source = source.replace(enqueue_intermediate, enqueue_new, 1)
elif not (
    "grain.收纳({ chunk, allowRetry, completions });" in source
    and "const 达到合包阈值 = nextBytes >= 上行合包目标字节 || chunk.byteLength >= 上行合包目标字节;" in source
    and "}, 4);" in source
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

path.write_text(source, encoding="utf-8")
print("WebSocket transport, 4 ms / 64 KiB upload batching, and HTTP-only speed-test patches applied.")
