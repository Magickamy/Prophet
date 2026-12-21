#!/usr/bin/env python3
from pathlib import Path

source = Path("_worker.js").read_text(encoding="utf-8")
start = source.index("function 获取传输协议配置(")
end = source.index("\nfunction 获取传输路径参数值(", start)
config = source[start:end]

assert "xhttp&mode=stream-one&extra=" in config, "XHTTP must remain stream-one"
assert '"noGRPCHeader": true' in config, "XHTTP must not advertise gRPC Content-Type"
assert config.count('"noGRPCHeader": true') == 1, "Expected exactly one noGRPCHeader option"
assert '"xPaddingPlacement": "queryInHeader"' in config
assert '"xPaddingMethod": "tokenish"' in config
assert '"xPaddingHeader": 本机标识头' in config
assert '"xPaddingKey": 本机标识键' in config

# noGRPCHeader is inside the XHTTP extra object, not the gRPC transport branch.
grpc_branch = config.split("const 是gRPC", 1)[1]
assert "noGRPCHeader" not in grpc_branch.split("const 叉混淆JSON", 1)[0]

dispatch_start = source.index("const 命中埃克斯HTTP特征")
dispatch_end = source.index("return await 处理埃克斯HTTP请求", dispatch_start)
dispatch = source[dispatch_start:dispatch_end]
assert "request.headers.get(本机标识头)" in dispatch
assert "url.searchParams.get(本机标识键)" in dispatch

handler_start = source.index("async function 处理埃克斯HTTP请求(")
handler_end = source.index("\nfunction 有效数据长度(", handler_start)
handler = source[handler_start:handler_end]
assert "request.body.getReader()" in handler
assert "socket.readable.pipeTo(响应流.writable" in handler
assert "socket.writable" in handler
response_header_start = handler.index("const responseHeaders = new Headers({")
response_header_end = handler.index("\\n\\t});", response_header_start)
response_header_block = handler[response_header_start:response_header_end]
assert "'Content-Type': 'text/event-stream'" in response_header_block, "stream-one response must use SSE content type"
assert "'Content-Type': 'application/octet-stream'" not in response_header_block, "old non-SSE response header must be removed"

print("XHTTP config/dispatch/stream-one SSE invariants: PASS")
