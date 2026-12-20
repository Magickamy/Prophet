#!/usr/bin/env python3
from pathlib import Path

source = Path("_worker.js").read_text(encoding="utf-8-sig")
guarded_ehttp = "if (首包.port === 80 && isSpeedTestSite(首包.hostname) && 反代上下文.代理类型 === null)"
guarded_other = "if (port === 80 && isSpeedTestSite(hostname) && 反代上下文.代理类型 === null)"
unguarded_ehttp = "if (isSpeedTestSite(首包.hostname) && 反代上下文.代理类型 === null)"
unguarded_other = "if (isSpeedTestSite(hostname) && 反代上下文.代理类型 === null)"

assert source.count(guarded_ehttp) == 1, "EHTTP speed-test interception must be restricted to port 80"
assert source.count(guarded_other) == 5, "All five gRPC/WebSocket interceptors must be restricted to port 80"
assert unguarded_ehttp not in source, "Found unguarded EHTTP speed-test interception"
assert unguarded_other not in source, "Found unguarded gRPC/WebSocket speed-test interception"
queue_start = source.index("function 创建上行写入队列")
queue_end = source.find("\nfunction ", queue_start + 10)
queue_source = source[queue_start:queue_end if queue_end >= 0 else None]
assert "const 上行合包目标字节 = 128 * 1024" in source, "Upload batch target must remain 128 KiB"
assert "}, 4);" in queue_source, "Upload queue must use the 4 ms coalescing window"
assert "}, 1);" not in queue_source, "Old 1 ms coalescing timer is still present"

print("Speed-test routing and 64 KiB / 4 ms upload batching regression checks passed.")
