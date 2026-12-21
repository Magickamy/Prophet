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
assert "const 上行合包目标字节 = 64 * 1024" in source, "Upload batch target must remain 64 KiB"
assert "const 合包最大等待毫秒 = 2;" in queue_source, "Upload queue must keep the configured bounded 2 ms coalescing window"
assert "}, 合包最大等待毫秒);" in queue_source, "Upload queue timer must use the bounded coalescing setting"

print("Speed-test routing and adaptive upload batching regression checks passed.")
