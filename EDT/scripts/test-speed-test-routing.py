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
print("Speed-test routing regression check passed (6/6 interceptors are HTTP-only).")
