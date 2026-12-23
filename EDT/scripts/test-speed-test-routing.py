#!/usr/bin/env python3
from pathlib import Path
source = Path("_worker.js").read_text(encoding="utf-8-sig")
assert "function isSpeedTestSite(hostname)" in source
assert "'speed.cloudflare.com'" in source and "'cp.cloudflare.com'" in source
assert "function 构造本地204响应" in source
assert "function 构造WS本地204响应" in source
assert "启用WS本地测速模式" in source
assert "处理WS本地测速数据" in source
assert source.count("isSpeedTestSite(") >= 7, "expected speed-test interception in HTTP/TCP and WS protocol paths"
assert "创建上行写入队列" in source, "original-core upload queue must remain present"
print("Original-core speed-test routing and local response handlers: PASS")
