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
print("WebSocket transport, 4 ms / 64 KiB upload batching, and HTTP-only speed-test patches applied.")
