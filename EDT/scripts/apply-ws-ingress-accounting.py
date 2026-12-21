from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")
marker = "// Count the currently processing frame until its handler releases the data."
if marker in source:
    print("WebSocket ingress active-frame accounting already applied.")
else:
    old = """\t\tconst enqueuedAt = WS诊断日志打印 ? performance.now() : 0;
\t\t追加WS显式传输任务(async () => {
\t\t\tif (WS诊断日志打印) {
\t\t\t\tconst queueWait = performance.now() - enqueuedAt;
\t\t\t\tWS接收统计.queueWaitMs += queueWait;
\t\t\t\tif (WS诊断日志打印) 记录WS延迟(WS队列等待延迟, queueWait);
\t\t\t\tWS接收统计.maxQueueWaitMs = Math.max(WS接收统计.maxQueueWaitMs, queueWait);
\t\t\t}
\t\t\tWS显式队列字节 = Math.max(0, WS显式队列字节 - chunkSize);
\t\t\tWS显式队列条目 = Math.max(0, WS显式队列条目 - 1);
\t\t\tif (WS显式传输失败) return;
\t\t\tconst processingStartedAt = WS诊断日志打印 ? performance.now() : 0;
\t\t\ttry { await 处理WS入站数据(data); }
\t\t\tfinally {
\t\t\t\tif (WS诊断日志打印) {
\t\t\t\t\tconst elapsed = performance.now() - processingStartedAt;
\t\t\t\t\tWS接收统计.processingMs += elapsed;
\t\t\t\t\tif (WS诊断日志打印) 记录WS延迟(WS处理延迟, elapsed);
\t\t\t\t\tWS接收统计.maxProcessingMs = Math.max(WS接收统计.maxProcessingMs, elapsed);
\t\t\t\t}
\t\t\t}
\t\t});"""
    new = """\t\tconst enqueuedAt = WS诊断日志打印 ? performance.now() : 0;
\t\t追加WS显式传输任务(async () => {
\t\t\ttry {
\t\t\t\tif (WS诊断日志打印) {
\t\t\t\t\tconst queueWait = performance.now() - enqueuedAt;
\t\t\t\t\tWS接收统计.queueWaitMs += queueWait;
\t\t\t\t\t记录WS延迟(WS队列等待延迟, queueWait);
\t\t\t\t\tWS接收统计.maxQueueWaitMs = Math.max(WS接收统计.maxQueueWaitMs, queueWait);
\t\t\t\t}
\t\t\t\tif (WS显式传输失败) return;
\t\t\t\tconst processingStartedAt = WS诊断日志打印 ? performance.now() : 0;
\t\t\t\ttry { await 处理WS入站数据(data); }
\t\t\t\tfinally {
\t\t\t\t\tif (WS诊断日志打印) {
\t\t\t\t\t\tconst elapsed = performance.now() - processingStartedAt;
\t\t\t\t\t\tWS接收统计.processingMs += elapsed;
\t\t\t\t\t\t记录WS延迟(WS处理延迟, elapsed);
\t\t\t\t\t\tWS接收统计.maxProcessingMs = Math.max(WS接收统计.maxProcessingMs, elapsed);
\t\t\t\t\t}
\t\t\t\t}
\t\t\t} finally {
\t\t\t\t// Count the currently processing frame until its handler releases the data.
\t\t\t\tWS显式队列字节 = Math.max(0, WS显式队列字节 - chunkSize);
\t\t\t\tWS显式队列条目 = Math.max(0, WS显式队列条目 - 1);
\t\t\t}
\t\t});"""
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one ingress queue task block, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print("Applied WebSocket ingress active-frame accounting.")
