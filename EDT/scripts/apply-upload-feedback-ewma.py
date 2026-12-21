from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")
changes = []

def replace_once(old, new, label):
    global source
    if new in source:
        return
    count = source.count(old)
    if count == 0:
        return
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    source = source.replace(old, new, 1)
    changes.append(label)

if "let 写入耗时EWMA = 0;" not in source:
    replace_once(
        "const 合包目标最小字节 = 16 * 1024, 合包目标中间字节 = 32 * 1024;",
        "const 合包目标最小字节 = 16 * 1024, 合包目标中间字节 = 32 * 1024;\n\tlet 写入耗时EWMA = 0;",
        "write EWMA state"
    )

replace_once(
    "let 最近入队时间 = 0, 入站速率EWMA = 0, 当前合包目标 = 合包目标最小字节;",
    "let 最近入队时间 = null, 入站速率EWMA = 0, 当前合包目标 = 合包目标最小字节;",
    "null arrival sentinel"
)
replace_once("if (最近入队时间) {", "if (最近入队时间 !== null) {", "zero-time arrival handling")
replace_once("const elapsed = Math.max(1, now - 最近入队时间);",
             "const elapsed = Math.max(0.1, now - 最近入队时间);",
             "sub-millisecond arrival floor")
replace_once(
    "const averageWriteMs = metrics.writeCount ? metrics.writeDurationMs / metrics.writeCount : 0;",
    "const averageWriteMs = 写入耗时EWMA;",
    "EWMA feedback"
)

update = "写入耗时EWMA = 写入耗时EWMA ? 写入耗时EWMA * 0.75 + elapsed * 0.25 : elapsed;"
old_write = "metrics.writeDurationMs += elapsed;"
if source.count(update) == 0:
    count = source.count(old_write)
    if count != 2:
        raise SystemExit(f"write EWMA updates: expected 2 write completion paths, found {count}")
    source = source.replace(old_write, old_write + "\n\t\t\t\t\t\t" + update)
    changes.append("success/error write EWMA updates")
elif source.count(update) != 2:
    raise SystemExit("EWMA update must exist on both write success and failure paths")

replace_once(
    "更新合包目标(chunk.byteLength, Date.now());",
    "更新合包目标(chunk.byteLength, performance.now());",
    "high-resolution arrival clock"
)

required = [
    "let 写入耗时EWMA = 0;",
    "let 最近入队时间 = null",
    "if (最近入队时间 !== null) {",
    "Math.max(0.1, now - 最近入队时间)",
    "const averageWriteMs = 写入耗时EWMA;",
    update,
    "更新合包目标(chunk.byteLength, performance.now());",
]
for token in required:
    if token not in source:
        raise SystemExit("EWMA candidate incomplete; missing: " + token)
if source.count(update) != 2:
    raise SystemExit("EWMA update must exist on both write success and failure paths")

if changes:
    path.write_text(source, encoding="utf-8")
    print("Applied upload feedback EWMA: " + ", ".join(changes))
else:
    print("Upload feedback EWMA candidate already complete.")
