from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")
marker = "let 写入耗时EWMA = 0;"
if marker in source:
    print("Upload feedback EWMA already applied.")
else:
    anchors = [
        "const 合包目标最小字节 = 16 * 1024, 合包目标中间字节 = 32 * 1024;",
        "let 最近入队时间 = 0, 入站速率EWMA = 0, 当前合包目标 = 合包目标最小字节;",
        "if (最近入队时间) {",
        "const elapsed = Math.max(1, now - 最近入队时间);",
        "const averageWriteMs = metrics.writeCount ? metrics.writeDurationMs / metrics.writeCount : 0;",
        "metrics.writeDurationMs += elapsed;",
        "更新合包目标(chunk.byteLength, Date.now());",
    ]
    counts = [source.count(x) for x in anchors]
    if counts != [1, 1, 1, 1, 1, 2, 1]:
        raise SystemExit(f"Unexpected upload feedback anchors: {counts}")

    source = source.replace(
        anchors[0],
        anchors[0] + "\n\tlet 写入耗时EWMA = 0;",
        1,
    )
    source = source.replace(
        anchors[1],
        "let 最近入队时间 = null, 入站速率EWMA = 0, 当前合包目标 = 合包目标最小字节;",
        1,
    )
    source = source.replace(anchors[2], "if (最近入队时间 !== null) {", 1)
    source = source.replace(anchors[3], "const elapsed = Math.max(0.1, now - 最近入队时间);", 1)
    source = source.replace(
        anchors[4],
        "const averageWriteMs = 写入耗时EWMA;",
        1,
    )
    source = source.replace(
        anchors[5],
        anchors[5] + "\\n\\t\\t\\t\\t\\t\\t写入耗时EWMA = 写入耗时EWMA ? 写入耗时EWMA * 0.75 + elapsed * 0.25 : elapsed;",
    )
    source = source.replace(
        anchors[6],
        "更新合包目标(chunk.byteLength, performance.now());",
        1,
    )
    path.write_text(source, encoding="utf-8")
    print("Applied high-resolution arrival sampling and write-latency EWMA.")
