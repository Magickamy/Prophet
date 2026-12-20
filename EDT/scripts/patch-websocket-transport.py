from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

old_upload_constants = "const 上行合包目标字节 = 20 * 1024, 上行队列最大字节 = 16 * 1024 * 1024, 上行队列最大条目 = 4096;"
new_upload_constants = "const 上行合包目标字节 = 128 * 1024, 上行队列最大字节 = 16 * 1024 * 1024, 上行队列最大条目 = 4096;"
intermediate_upload_constants = "const 上行合包目标字节 = 64 * 1024, 上行队列最大字节 = 16 * 1024 * 1024, 上行队列最大条目 = 4096;"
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
elif clear_new not in source:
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
elif enqueue_new not in source:
    raise SystemExit("Cannot locate upload queue enqueue tail")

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
print("WebSocket transport, 4 ms / 128 KiB upload batching, and HTTP-only speed-test patches applied.")
