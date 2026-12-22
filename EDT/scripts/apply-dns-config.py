#!/usr/bin/env python3
from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

# The main Worker already contains the later KV-backed, request-scoped DNS implementation.
# Do not reapply the legacy environment-only patch over that newer implementation.
if "DNS请求设置.set(request, { forwarding: 解析DNS上游(DNS上游配置值), doh: 解析DoH地址(DNSDoH配置值) });" in source:
    print("Request-scoped runtime DNS configuration is already present; skipping legacy patch.")
    raise SystemExit(0)

def replace_once(old, new, label):
    global source
    count = source.count(old)
    if new in source and (old in new or count == 0):
        return
    if label == "request-scoped DNS environment settings" and "DNS请求设置.set(request, { forwarding: 解析DNS上游(DNS上游配置值), doh: 解析DoH地址(DNSDoH配置值) });" in source:
        return
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

# Keep resolver settings isolated per Request; never use mutable module-global values.
replace_once(
    "let config_JSON, 缓存SOCKS5白名单 = null, 调试日志打印 = false, WS诊断日志打印 = false;",
    "let config_JSON, 缓存SOCKS5白名单 = null, 调试日志打印 = false, WS诊断日志打印 = false;\nconst DNS请求设置 = new WeakMap();",
    "request-keyed DNS settings map",
)
replace_once(
    "\t\tconst DNS_FORWARD_UPSTREAM = 解析DNS上游(env.DNS_FORWARD_UPSTREAM);\n\t\tconst DNS_DOH_URL = 解析DoH地址(env.DNS_DOH_URL);",
    "\t\tDNS请求设置.set(request, { forwarding: 解析DNS上游(env.DNS_FORWARD_UPSTREAM), doh: 解析DoH地址(env.DNS_DOH_URL) });",
    "request-scoped DNS environment settings",
)

# Forwarding receives the original Request and retrieves its own DNS-over-TCP upstream.
replace_once(
    "async function forwardataudp(udpChunk, webSocket, respHeader, request, 响应封装器 = null, DNS上游 = { hostname: '8.8.4.4', port: 53 }) {",
    "async function forwardataudp(udpChunk, webSocket, respHeader, request, 响应封装器 = null) {\n\tconst DNS上游 = DNS请求设置.get(request)?.forwarding || { hostname: '8.8.4.4', port: 53 };",
    "request-scoped DNS forwarding",
)

# Remove accidental lexical references from top-level transport handlers.
for old, new, label in [
    ("forwardataudp(首包.rawData, 叉桥, udpRespHeader, request, null, DNS_FORWARD_UPSTREAM)", "forwardataudp(首包.rawData, 叉桥, udpRespHeader, request)", "XHTTP first DNS call"),
    ("forwardataudp(value, 叉桥, udpRespHeader, request, null, DNS_FORWARD_UPSTREAM)", "forwardataudp(value, 叉桥, udpRespHeader, request)", "XHTTP DNS call"),
    ("forwardataudp(payload, grpcBridge, null, request, null, DNS_FORWARD_UPSTREAM)", "forwardataudp(payload, grpcBridge, null, request)", "gRPC DNS payload call"),
    ("forwardataudp(rawData, grpcBridge, null, request, null, DNS_FORWARD_UPSTREAM)", "forwardataudp(rawData, grpcBridge, null, request)", "gRPC DNS frame call"),
    ("forwardataudp(chunk, serverSock, null, request, null, DNS_FORWARD_UPSTREAM)", "forwardataudp(chunk, serverSock, null, request)", "WebSocket DNS chunk call"),
    ("forwardataudp(rawData, serverSock, respHeader, request, null, DNS_FORWARD_UPSTREAM)", "forwardataudp(rawData, serverSock, respHeader, request)", "WebSocket DNS first frame call"),
    ("\t\t}, DNS_FORWARD_UPSTREAM);", "\t\t});", "Trojan DNS callback"),
    ("DoH查询(address, 'A', DNS_DOH_URL)", "DoH查询(address, 'A', DNS请求设置.get(request)?.doh)", "preload A lookup"),
    ("DoH查询(address, 'AAAA', DNS_DOH_URL)", "DoH查询(address, 'AAAA', DNS请求设置.get(request)?.doh)", "preload AAAA lookup"),
    ("await turnConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS_DOH_URL)", "await turnConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS请求设置.get(request)?.doh)", "admin TURN resolver"),
    ("await sstpConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS_DOH_URL)", "await sstpConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS请求设置.get(request)?.doh)", "admin SSTP resolver"),
    ("turnConnect(ctx代理参数, host, portNum, TCP连接, DNS_DOH_URL)", "turnConnect(ctx代理参数, host, portNum, TCP连接, DNS请求设置.get(request)?.doh)", "TURN resolver"),
    ("sstpConnect(ctx代理参数, host, portNum, TCP连接, DNS_DOH_URL)", "sstpConnect(ctx代理参数, host, portNum, TCP连接, DNS请求设置.get(request)?.doh)", "SSTP resolver"),
    ("解析地址端口(ctx反代IP, host, yourUUID, DNS_DOH_URL)", "解析地址端口(ctx反代IP, host, yourUUID, DNS请求设置.get(request)?.doh)", "proxy IP resolver"),
]:
    replace_once(old, new, label)

if ", DNS_FORWARD_UPSTREAM)" in source:
    raise SystemExit("Unexpected DNS_FORWARD_UPSTREAM argument remains at a call site")
if ", DNS_DOH_URL)" in source:
    raise SystemExit("Unexpected DNS_DOH_URL argument remains at a call site")

path.write_text(source, encoding="utf-8")
print("Applied request-keyed DNS_FORWARD_UPSTREAM and DNS_DOH_URL settings.")
