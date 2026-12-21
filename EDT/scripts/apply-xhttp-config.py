#!/usr/bin/env python3
from pathlib import Path
import re

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")
old = '"xPaddingKey": 本机标识键\n\t};'
new = '"xPaddingKey": 本机标识键,\n\t\t"noGRPCHeader": true\n\t};'

if '"noGRPCHeader": true' in source:
    if source.count('"noGRPCHeader": true') != 1:
        raise SystemExit("Unexpected duplicate noGRPCHeader setting")
    print("XHTTP noGRPCHeader already enabled.")
else:
    if source.count(old) != 1:
        raise SystemExit("Could not uniquely locate XHTTP extra config; refusing to patch")
    source = source.replace(old, new, 1)
    print("Enabled noGRPCHeader for generated XHTTP stream-one configs.")

handler_start = source.index("async function 处理埃克斯HTTP请求(")
handler_end = source.index("\nfunction 有效数据长度(", handler_start)
handler = source[handler_start:handler_end]
old_headers = """const responseHeaders = new Headers({
\t\t'Content-Type': 'application/octet-stream',
\t\t'X-Accel-Buffering': 'no',
\t\t'Cache-Control': 'no-store'
\t});"""
new_headers = old_headers.replace("'application/octet-stream'", "'text/event-stream'")
if old_headers in handler:
    if handler.count(old_headers) != 1:
        raise SystemExit("Unexpected duplicate XHTTP response header block")
    handler = handler.replace(old_headers, new_headers, 1)
    source = source[:handler_start] + handler + source[handler_end:]
    print("Enabled SSE response content type for XHTTP stream-one.")
elif handler.count(new_headers) == 1:
    print("XHTTP SSE response content type already enabled.")
else:
    raise SystemExit("Could not uniquely locate XHTTP response headers; refusing to patch")

updated, count = re.subn(
    r"const Version = '[^']+';",
    "const Version = '2026-12-21 17:00:00';",
    source,
    count=1,
)
if count != 1:
    raise SystemExit("Could not uniquely update Worker version")
path.write_text(updated, encoding="utf-8")
